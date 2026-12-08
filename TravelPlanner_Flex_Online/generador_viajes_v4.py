"""Generador de itinerarios automáticos, editable y compatible con el esquema existente.

Los servicios externos se agregan como sugerencias/cotizaciones pendientes. No se
simulan compras, reservaciones, disponibilidad ni tarifas de proveedores.
"""
from datetime import date
from math import ceil
import json
from municipios_veracruz import haversine, norm

FOOD_TYPES = ('desayuno', 'comida', 'cena')
MEAL_SCHEDULE = (('desayuno', '08:30', 45), ('comida', '14:00', 60), ('cena', '20:00', 60))
ACTIVITY_SCHEDULE = ('10:00', '16:00')


def _round_money(value, step=50):
    """Redondea estimaciones a un múltiplo legible de MXN."""
    return int(round(float(value) / step) * step)


def resolve_origin_coordinates(city, state, fallback_coords, geocoder):
    """Resolve the entered city; use state reference coordinates only as a disclosed fallback."""
    city = str(city or '').strip()[:100]
    fallback = (float(fallback_coords[0]), float(fallback_coords[1]))
    if not city:
        return fallback, 'centro_estatal', (
            'No indicaste ciudad de origen. La distancia se estimó desde el centro geográfico del estado; '
            'agrega tu ciudad para mejorar el cálculo.'
        )
    try:
        geo = geocoder(city, state)
    except Exception:
        geo = None
    if geo:
        try:
            lat, lon = float(geo['lat']), float(geo['lon'])
            if 14 <= lat <= 33 and -119 <= lon <= -86:
                return (lat, lon), 'ciudad_geocodificada', ''
        except (KeyError, TypeError, ValueError):
            pass
    return fallback, 'centro_estatal', (
        f'No se pudo localizar «{city}, {state}». La distancia se estimó desde el centro geográfico del estado; '
        'verifica el transporte o corrige la ciudad de origen.'
    )


def _hotel_nightly_range(state, municipality=''):
    """Rango presupuestario genérico por habitación/noche; no es tarifa de proveedor."""
    premium_states = {
        'Baja California', 'Baja California Sur', 'Ciudad de México',
        'Jalisco', 'Nuevo León', 'Quintana Roo', 'Yucatán', 'Oaxaca'
    }
    premium_places = {
        'cancun', 'playa del carmen', 'tulum', 'los cabos', 'san jose del cabo',
        'la paz', 'puerto vallarta', 'guadalajara', 'monterrey', 'merida',
        'oaxaca de juarez', 'ciudad de mexico'
    }
    state_key = str(state or '').strip()
    municipality_key = norm(str(municipality or ''))
    if state_key in premium_states or any(place in municipality_key for place in premium_places):
        return (1300, 2100, 3400)
    return (850, 1350, 2200)


def _transport_range(mode, distance_km):
    """Rango orientativo por trayecto. Nunca representa una cotización real."""
    km = max(0.0, float(distance_km or 0))
    if mode == 'avion':
        # No asignar una tarifa aérea ficticia a trayectos muy cortos sin validar aeropuertos/ruta.
        if km < 250:
            return (0, 0, 0), 'ruta corta: verificar aeropuerto y disponibilidad antes de estimar'
        # Ajuste para aproximar distancia de ruta frente a distancia geodésica.
        route_km = km * 1.15
        low = max(1500, route_km * 1.50)
        high = max(3200, route_km * 3.10)
        estimate = (low + high) / 2
        return tuple(_round_money(x, 100) for x in (low, estimate, high)), 'por pasajero y trayecto'
    if mode == 'autobus':
        low = max(250, km * 0.75)
        high = max(650, km * 1.50)
        estimate = (low + high) / 2
        return tuple(_round_money(x, 50) for x in (low, estimate, high)), 'por pasajero y trayecto'
    # Automóvil: costo de combustible/peajes aproximado por vehículo, no por pasajero.
    low = max(300, km * 1.50)
    high = max(600, km * 2.80)
    estimate = (low + high) / 2
    return tuple(_round_money(x, 50) for x in (low, estimate, high)), 'por vehículo y trayecto'


def _google_price_range(place):
    """Acepta únicamente rangos monetarios devueltos por Google en MXN."""
    value = (place or {}).get('price_range')
    if not isinstance(value, dict) or str(value.get('currency') or '').upper() != 'MXN':
        return None
    try:
        low, high = float(value.get('min')), float(value.get('max'))
    except (TypeError, ValueError):
        return None
    if low < 0 or high < low:
        return None
    return low, high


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


def _unique_meal_assignments(google_restaurants, catalog_food, day_count, seed=0):
    """Asigna restaurantes distintos a cada comida; nunca repite un Place ID.

    Prioriza cafeterías para desayunos y restaurantes para comida/cena. Si se
    agotan los resultados de Google, utiliza lugares gastronómicos del catálogo.
    Si tampoco hay suficientes opciones, deja la comida pendiente en lugar de
    repetir el mismo establecimiento durante el viaje.
    """
    import random

    def dedupe(items, google=False):
        result, seen_ids, seen_names = [], set(), set()
        for raw in items or []:
            item = dict(raw)
            place_id = _google_place_id(item) if google else str(item.get('id_lugar') or '')
            name_key = norm(str(item.get('nombre') or ''))
            key = place_id or name_key
            if not key or key in seen_ids or (not place_id and name_key in seen_names):
                continue
            seen_ids.add(key)
            if name_key:
                seen_names.add(name_key)
            result.append(item)
        return result

    google = dedupe(google_restaurants, google=True)
    cafes = [x for x in google if any(k in norm(str(x.get('tipo') or '')) for k in ('cafe', 'cafeter', 'coffee', 'panader'))]
    restaurants = [x for x in google if x not in cafes]
    catalog = dedupe(catalog_food, google=False)

    rng = random.Random(str(seed))
    rng.shuffle(cafes)
    rng.shuffle(restaurants)
    rng.shuffle(catalog)

    used_google_ids, used_names, used_catalog_ids = set(), set(), set()

    def take(pool, google_source):
        for item in pool:
            pid = _google_place_id(item) if google_source else str(item.get('id_lugar') or '')
            name_key = norm(str(item.get('nombre') or ''))
            identity = pid or name_key
            if not identity or identity in (used_google_ids if google_source else used_catalog_ids):
                continue
            if name_key and name_key in used_names:
                continue
            if google_source:
                used_google_ids.add(identity)
            else:
                used_catalog_ids.add(identity)
            if name_key:
                used_names.add(name_key)
            return item
        return None

    assignments = []
    for day_index in range(max(0, int(day_count))):
        for meal_index, _kind in enumerate(FOOD_TYPES):
            if meal_index == 0:  # Desayuno: cafetería primero.
                selected = take(cafes, True) or take(restaurants, True)
            else:  # Comida y cena: restaurante primero.
                selected = take(restaurants, True) or take(cafes, True)
            catalog_item = None
            if selected is None:
                catalog_item = take(catalog, False)
            assignments.append({'google': selected, 'catalog': catalog_item})
    return assignments



def recommend_transport_for_budget(
    budget, distance_km, people, nights, day_count, destination, municipality='',
    include_hotel=True, include_meals=True, include_activities=True,
    meal_source='google', google_restaurants=None, points=None,
    activity_preference='Todas', seed=0, reserve_pct=15, center=None,
):
    """Recommend a transport mode against the user's total trip budget.

    Uses the same transparent planning ranges as the automatic itinerary. It is
    not a live quote. If a Google restaurant has no MXN price range, a modest
    meal allowance is used only for mode selection and is explicitly reported;
    the restaurant's saved price remains unavailable/zero until the user edits it.
    """
    budget = float(budget)
    people = max(1, int(people or 1))
    nights = max(0, int(nights or 0))
    day_count = max(1, int(day_count or 1))
    points = [dict(x) for x in (points or [])]
    if center:
        def _point_distance(item):
            try:
                if item.get('lat') is None or item.get('lon') is None:
                    return 1e6
                return haversine(float(center[0]), float(center[1]), float(item['lat']), float(item['lon']))
            except (TypeError, ValueError):
                return 1e6
        points.sort(key=lambda item: (_point_distance(item), str(item.get('nombre') or '')))
    unique_points = {}
    for item in points:
        unique_points.setdefault(norm(str(item.get('nombre') or '')), item)
    points = list(unique_points.values())
    google_restaurants = list(google_restaurants or [])
    components = {'hospedaje': 0.0, 'alimentacion': 0.0, 'actividades': 0.0}
    notes = []

    if include_hotel and nights:
        _low, mid, _high = _hotel_nightly_range(destination, municipality)
        components['hospedaje'] = float(mid * nights)  # one room assumption, same as generator

    missing_google_prices = 0
    if include_meals:
        catalog_food = [x for x in points if _is_food(x)]
        assignments = _unique_meal_assignments(
            google_restaurants if meal_source == 'google' else [],
            catalog_food, day_count, seed=seed)
        allowances = (100.0, 180.0, 140.0)
        for index, assignment in enumerate(assignments):
            meal_allowance = allowances[index % 3]
            google_item = assignment.get('google')
            catalog_item = assignment.get('catalog')
            if google_item:
                price_range = _google_price_range(google_item)
                if price_range:
                    per_person = (price_range[0] + price_range[1]) / 2
                else:
                    # Planning allowance only; do not store it as a Google price.
                    per_person = meal_allowance
                    missing_google_prices += 1
            elif catalog_item:
                per_person = meal_allowance
            else:
                # Reserve a basic meal allowance even when a restaurant is still pending.
                per_person = meal_allowance
            components['alimentacion'] += per_person * people
        if missing_google_prices:
            notes.append(
                f'{missing_google_prices} comida(s) sin rango de Google usan una asignación provisional '
                'solo para comparar el presupuesto; no se presenta como precio del restaurante ni se guarda como tarifa.'
            )

    unpriced_activities = 0
    if include_activities:
        attractions = [x for x in points if not _is_food(x) and not _is_hotel(x)
                       and str(x.get('categoria') or '') not in ('Compras',)
                       and _activity_matches(x, activity_preference)]
        slots = 1 if day_count == 1 else max(1, 2 * day_count - 2)
        selected_activities = attractions[:slots]
        unpriced_activities += max(0, slots - len(selected_activities))
        for item in selected_activities:
            try:
                activity_price = max(0.0, float(item.get('precio_estimado') or 0))
                components['actividades'] += activity_price * people
                if activity_price <= 0:
                    unpriced_activities += 1
            except (TypeError, ValueError):
                unpriced_activities += 1
        if unpriced_activities:
            notes.append(
                f'{unpriced_activities} actividad(es) sin tarifa registrada no se suman al cálculo; '
                'verifica si son gratuitas o requieren pago.'
            )

    base = sum(components.values())
    candidates = {}
    if distance_km is not None:
        for mode in ('avion', 'autobus', 'auto'):
            (low_unit, unit, high_unit), basis = _transport_range(mode, distance_km)
            if mode == 'avion' and (unit <= 0 or high_unit <= 0):
                candidates[mode] = {
                    'disponible': False, 'transporte_estimado': None,
                    'total_estimado': None,
                    'motivo': 'Ruta corta: hay que verificar aeropuertos y disponibilidad antes de estimar un vuelo.'
                }
                continue
            passenger_count = 1 if mode == 'auto' else people
            transport_total = round(float(unit) * passenger_count * 2, 2)
            total_before_reserve = base + transport_total
            total_with_reserve = round(total_before_reserve * (1 + reserve_pct / 100), 2)
            candidates[mode] = {
                'disponible': True,
                'transporte_estimado': transport_total,
                'total_estimado': total_with_reserve,
                'rango_transporte': [round(float(low_unit) * passenger_count * 2, 2),
                                    round(float(high_unit) * passenger_count * 2, 2)],
                'base_sin_transporte': round(base, 2),
                'reserva_pct': reserve_pct,
                'base_por_categoria': {k: round(v, 2) for k, v in components.items()},
                'base_transporte': basis,
            }

    priority = ('avion', 'autobus', 'auto')
    available = [m for m in priority if candidates.get(m, {}).get('disponible')]
    if not available:
        return {
            'presupuesto_maximo': round(budget, 2), 'modo_recomendado': 'autobus',
            'estimacion_total': None, 'dentro_presupuesto': None,
            'estimaciones_por_medio': candidates,
            'base_por_categoria': {k: round(v, 2) for k, v in components.items()},
            'advertencias': notes + ['No se pudo calcular la distancia de origen al destino; se dejó autobús como opción inicial, pero debes verificar la ruta y su tarifa.'],
            'mensaje': 'No fue posible comparar medios de transporte porque falta una distancia confiable.'
        }

    feasible = [m for m in priority if m in available and candidates[m]['total_estimado'] <= budget]
    if feasible:
        selected = feasible[0]  # avión si cabe; si no, autobús; después automóvil.
        within = True
        rationale = 'Se recomienda avión porque su estimación cabe en el presupuesto.' if selected == 'avion' else (
            'Se recomienda autobús: el avión rebasa el presupuesto y el autobús sí cabe.' if selected == 'autobus' else
            'Se recomienda automóvil: avión y autobús rebasan el presupuesto, pero el costo estimado del vehículo sí cabe.')
    else:
        selected = min(available, key=lambda m: candidates[m]['total_estimado'])
        within = False
        rationale = 'Ninguna opción estimada cabe en el presupuesto; se seleccionó la de menor costo para reducir el excedente.'

    selected_total = candidates[selected]['total_estimado']
    notes.append(rationale)
    if not include_hotel:
        notes.append('El cálculo no incluye hospedaje porque se desactivó esa sección.')
    if not include_meals:
        notes.append('El cálculo no incluye alimentación porque se desactivó esa sección.')
    if not include_activities:
        notes.append('El cálculo no incluye actividades porque se desactivó esa sección.')
    return {
        'presupuesto_maximo': round(budget, 2),
        'modo_recomendado': selected,
        'estimacion_total': round(selected_total, 2),
        'dentro_presupuesto': within,
        'diferencia_presupuesto': round(budget - selected_total, 2),
        'base_por_categoria': {k: round(v, 2) for k, v in components.items()},
        'reserva_pct': reserve_pct,
        'estimaciones_por_medio': candidates,
        'advertencias': notes,
        'mensaje': f"{rationale} Total orientativo con reserva: ${selected_total:,.0f} MXN frente a un presupuesto de ${budget:,.0f} MXN."
    }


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

    # Transporte: rangos presupuestarios editables, nunca tarifas ni disponibilidad en vivo.
    transport_created = 0
    if include_transport:
        km = haversine(*origin_coords, *center) if center else None
        passenger_count = 1 if mode == 'auto' else people
        if km is not None:
            (low_unit, unit, high_unit), range_basis = _transport_range(mode, km)
        else:
            low_unit = unit = high_unit = 0
            range_basis = 'sin distancia calculable'
        for kind, day, a, b, when in (
            ('boleto_ida', start, origin, label, '07:00'),
            ('boleto_regreso', end, label, origin, '19:00'),
        ):
            total = round(unit * passenger_count, 2)
            low_total = round(low_unit * passenger_count, 2)
            high_total = round(high_unit * passenger_count, 2)
            note = (
                f'Rango orientativo: {low_unit:,.0f}–{high_unit:,.0f} MXN {range_basis}. '
                f'Estimación central: {unit:,.0f} MXN. Para {passenger_count} '
                f'{"vehículo" if mode == "auto" else "pasajeros"}: ${total:,.0f} MXN. '
                + ('Recomendación seleccionada según el presupuesto total indicado. ' if options.get('modo_presupuesto') == 'limite' else '') +
                'Estimación de TravelPlanner Flex, no cotización, tarifa ni boleto confirmado; '
                'el precio real depende de fecha, operador, disponibilidad, equipaje y anticipación.'
            ) if km is not None and unit > 0 else (
                'TARIFA_PENDIENTE: No se asignó precio automático porque la distancia es demasiado corta o no pudo calcularse. '
                'Verifica aeropuertos/ruta con un proveedor y captura una cotización antes de incluirla en el presupuesto.'
            )
            cur = db.execute(
                'INSERT INTO plan_concepto(id_viaje,fecha,tipo,nombre,hora,precio_unitario,cantidad,personas,nota) VALUES (?,?,?,?,?,?,?,?,?)',
                (tid, day, kind, ('Ida' if kind == 'boleto_ida' else 'Regreso') + ' · ' + a + ' → ' + b,
                 when, unit, 1, passenger_count, note))
            detail = {
                'tipo': 'estimacion', 'confirmado': False, 'metodo': 'rango_km_orientativo',
                'moneda': 'MXN', 'distancia_km': round(float(km), 1) if km is not None else None,
                'personas': passenger_count, 'base': range_basis,
                'precio_minimo_unitario': low_unit, 'precio_estimado_unitario': unit,
                'precio_maximo_unitario': high_unit, 'total_minimo': low_total,
                'total_estimado': total, 'total_maximo': high_total,
                'tarifa_pendiente': not (km is not None and unit > 0)
            }
            tr = db.execute(
                'INSERT INTO transporte(id_viaje,tipo,origen,destino,fecha_hora_salida,fecha_hora_llegada,costo,num_reservacion,proveedor,detalle_tarifa) VALUES (?,?,?,?,?,?,?,?,?,?)',
                (tid, mode, a, b, day + 'T' + when, '', total, '',
                 'Estimación TravelPlanner Flex', json.dumps(detail, ensure_ascii=False)))
            db.execute('INSERT INTO plan_vinculo(id_viaje,id_concepto,tipo,id_registro) VALUES (?,?,?,?)',
                       (tid, cur.lastrowid, 'transporte', tr.lastrowid))
            transport_created += 1

    # Hospedaje: estimación por habitación/noche, sin multiplicar automáticamente por pasajero.
    # No es una tarifa de un hotel concreto ni confirma capacidad/disponibilidad.
    hotel_created = False
    if include_hotel and start != end:
        google_hotel = google_hotels[0] if google_hotels else None
        hotel_place_id = _google_place_id(google_hotel)
        hotel_name = 'Hospedaje por confirmar · ' + label
        hotel_address = label
        if hotel_place_id:
            # Por condiciones de Google se conserva el Place ID, no el nombre/dirección de la ficha.
            hotel_address = 'Google Place ID:' + hotel_place_id
        nights = max(1, (date.fromisoformat(end) - date.fromisoformat(start)).days)
        low_night, estimate_night, high_night = _hotel_nightly_range(destination, municipality)
        rooms = 1  # Una habitación por defecto; no se multiplica el precio por número de viajeros.
        low_total = low_night * nights * rooms
        estimate_total = estimate_night * nights * rooms
        high_total = high_night * nights * rooms
        hotel_detail = {
            'tipo': 'estimacion', 'confirmado': False, 'metodo': 'rango_generico_por_habitacion_noche',
            'moneda': 'MXN', 'noches': nights, 'habitaciones': rooms, 'adultos': people,
            'precio_minimo_por_habitacion_noche': low_night,
            'precio_estimado_por_habitacion_noche': estimate_night,
            'precio_maximo_por_habitacion_noche': high_night,
            'total_minimo': low_total, 'total_estimado': estimate_total, 'total_maximo': high_total,
            'nota': 'Una habitación para todo el grupo como supuesto inicial. Confirmar capacidad y tarifa con el hotel.'
        }
        db.execute(
            'INSERT INTO hospedaje(id_viaje,nombre,direccion,fecha_entrada,fecha_salida,costo,num_reservacion,estado,proveedor,detalle_tarifa,habitaciones,adultos,precio_por_habitacion,moneda) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (tid, hotel_name, hotel_address, start, end, estimate_total, '', 'pendiente',
             'Estimación TravelPlanner Flex', json.dumps(hotel_detail, ensure_ascii=False),
             rooms, people, estimate_night, 'MXN'))
        hotel_created = True

    # Comidas: se pueden desactivar; si Google falla, se usa el catálogo sin inventar reservas.
    if not include_meals:
        db.execute("DELETE FROM plan_concepto WHERE id_viaje=? AND tipo IN ('desayuno','comida','cena') AND automatico=1", (tid,))
    else:
        google_pool = [x for x in google_restaurants if _google_place_id(x)]
        meal_assignments = _unique_meal_assignments(
            google_pool if meal_source == 'google' else [],
            food,
            len(days),
            seed=tid,
        )
        meal_assignment_index = 0
        meals_without_place = 0
        for day_index, day_row in enumerate(days):
            day = day_row['fecha']
            for meal_index, (kind, hour, duration) in enumerate(MEAL_SCHEDULE):
                assignment = meal_assignments[meal_assignment_index]
                meal_assignment_index += 1
                selected_google = assignment['google']
                selected_catalog = assignment['catalog']
                if selected_google:
                    place_id = _google_place_id(selected_google)
                    title = kind.capitalize() + ' · Restaurante de Google Maps'
                    price_range = _google_price_range(selected_google)
                    if price_range:
                        low_price, high_price = price_range
                        amount = round((low_price + high_price) / 2, 2)
                        note = (
                            'Google Place ID:' + place_id +
                            f'. Rango orientativo devuelto por Google: {low_price:,.0f}–{high_price:,.0f} MXN por persona. '
                            'El punto medio se usa solo para presupuestar; confirma el menú en el establecimiento.'
                        )
                    else:
                        amount = 0
                        note = ('Google Place ID:' + place_id +
                                '. Google no proporcionó un rango de precios en MXN; precio no disponible. '
                                'No se agrega un costo inventado al presupuesto.')
                elif selected_catalog:
                    title = kind.capitalize() + ' · ' + str(selected_catalog.get('nombre') or 'Restaurante por elegir')
                    note = ('Estimación editable por persona; no es precio verificado ni reservación. ' +
                            str(selected_catalog.get('fuente') or ('Consulta restaurantes en ' + label)))
                    amount = (100, 180, 140)[meal_index]
                else:
                    title = kind.capitalize() + ' · Restaurante por elegir'
                    note = 'No se encontró un establecimiento distinto disponible para esta comida. Busca y selecciona un restaurante antes de confirmar tu itinerario.'
                    amount = 0
                    meals_without_place += 1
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
        'comidas_sin_restaurante': meals_without_place if include_meals else 0,
        'preferencia_actividades': activity_preference,
        'pendientes': (include_meals and not (google_pool if meal_source == 'google' else food)) or
                      (include_hotel and start != end) or (include_transport and center is None) or
                      (include_activities and not attractions),
    }
