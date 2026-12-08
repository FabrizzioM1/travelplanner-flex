"""Small, deterministic helpers for storing provider quotes without multiplying totals."""
from urllib.parse import urlparse


def provider_url(value):
    value = str(value or '').strip()
    parsed = urlparse(value)
    if parsed.scheme != 'https' or not parsed.netloc:
        raise ValueError('El enlace del proveedor debe ser una URL https válida.')
    return value


def hotel_quote_amount(provider_total, rooms):
    """The provider total already covers the chosen stay/occupancy/rooms; never multiply it."""
    total = round(float(provider_total), 2)
    rooms = int(rooms)
    if total <= 0 or not 1 <= rooms <= 20:
        raise ValueError('Precio total o número de habitaciones inválido.')
    return {'total': total, 'per_room_for_stay': round(total / rooms, 2), 'rooms': rooms}


def group_transport_total(provider_total, passengers):
    """Provider total is stored as-is for the whole group, not multiplied by passenger count."""
    total = round(float(provider_total), 2)
    passengers = int(passengers)
    if total <= 0 or passengers < 1:
        raise ValueError('Precio total o número de pasajeros inválido.')
    return {'total': total, 'per_passenger_reference': round(total / passengers, 2), 'passengers': passengers}


def validate_hotel_occupancy(adults, children, child_ages, travellers, rooms):
    adults, children, travellers, rooms = int(adults), int(children), int(travellers), int(rooms)
    ages = [int(x) for x in child_ages]
    if not 1 <= rooms <= 20 or adults < 1 or children < 0:
        raise ValueError('Habitaciones, adultos o niños fuera del rango permitido.')
    if adults + children > travellers:
        raise ValueError('La ocupación no puede superar el número de viajeros del viaje.')
    if children and (len(ages) != children or any(age < 0 or age > 17 for age in ages)):
        raise ValueError('Indica una edad válida para cada niño (0 a 17 años).')
    if not children and ages:
        raise ValueError('Se indicaron edades, pero el número de niños es cero.')
    return {'adultos': adults, 'ninos': children, 'edades_ninos': ages, 'habitaciones': rooms}
