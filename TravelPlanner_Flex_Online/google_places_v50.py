"""Google Places API (New) para TravelPlanner Flex 5.0.

Usa GOOGLE_MAPS_DEMO_KEY en el backend. No almacena nombres, direcciones,
coordenadas ni otros contenidos de Google. Solo se permite conservar el Place ID,
que se guarda en el campo actividad.lugar como `google_place_id:<id>`.
"""
from __future__ import annotations

import json
import os
import re
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from flask import jsonify, request

SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
DETAILS_URL = "https://places.googleapis.com/v1/places/{}"
SEARCH_FIELDS = (
    "places.id,places.displayName,places.formattedAddress,places.location,"
    "places.primaryTypeDisplayName,places.googleMapsUri"
)
# priceRange es el rango monetario que Places API puede devolver para un
# establecimiento. Es un campo Enterprise; si la clave no lo permite, se
# repite la búsqueda con campos básicos para conservar los resultados.
SEARCH_FIELDS_WITH_PRICE = SEARCH_FIELDS + ",places.priceRange"
DETAIL_FIELDS = (
    "id,displayName,formattedAddress,location,primaryTypeDisplayName,googleMapsUri"
)
DETAIL_FIELDS_EXTENDED = DETAIL_FIELDS + ",priceLevel,priceRange,regularOpeningHours"
PLACE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{10,256}$")


class PlacesProviderError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def _api_key() -> str:
    return os.environ.get("GOOGLE_MAPS_DEMO_KEY", "").strip()


def _google_request(url: str, method: str, payload: dict | None = None, fields: str = "") -> dict:
    key = _api_key()
    if not key:
        raise PlacesProviderError(
            "Google Places no está configurado. Revisa GOOGLE_MAPS_DEMO_KEY en Render.", 503
        )
    headers = {
        "X-Goog-Api-Key": key,
        "X-Goog-FieldMask": fields,
        "Accept": "application/json",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=12) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8"))
            message = body.get("error", {}).get("message", "")
        except Exception:
            message = ""
        if exc.code == 429:
            raise PlacesProviderError(
                "Se alcanzó el límite diario de Google Places. Inténtalo mañana o usa OpenStreetMap.", 429
            )
        if exc.code in (400, 403):
            raise PlacesProviderError(
                "Google rechazó la consulta. Verifica que GOOGLE_MAPS_DEMO_KEY sea válida y que Places API (New) esté disponible para la Demo Key. "
                + (message[:220] if message else ""), 502
            )
        raise PlacesProviderError("Google Places no pudo completar la búsqueda. Inténtalo de nuevo.", 502)
    except (URLError, TimeoutError, json.JSONDecodeError):
        raise PlacesProviderError("No fue posible conectar con Google Places. Inténtalo de nuevo.", 502)


def _text(value) -> str:
    if isinstance(value, dict):
        return str(value.get("text") or "").strip()
    return str(value or "").strip()


def _money_amount(value: dict | None) -> Decimal | None:
    """Convierte google.type.Money a Decimal sin perder los nanos."""
    if not isinstance(value, dict):
        return None
    try:
        units = Decimal(str(value.get("units") or "0"))
        nanos = Decimal(str(value.get("nanos") or 0)) / Decimal("1000000000")
        amount = units + nanos
        return amount if amount >= 0 else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def _normalise_price_range(value: dict | None) -> dict | None:
    """Normaliza priceRange; no inventa valores cuando Google no los entrega."""
    if not isinstance(value, dict):
        return None
    start = value.get("startPrice") or {}
    end = value.get("endPrice") or {}
    minimum = _money_amount(start)
    maximum = _money_amount(end)
    currency = str(start.get("currencyCode") or end.get("currencyCode") or "").strip().upper()
    if minimum is None and maximum is None:
        return None
    if not currency:
        return None
    return {
        "min": float(minimum) if minimum is not None else None,
        "max": float(maximum) if maximum is not None else None,
        "currency": currency,
    }


def _normalise(place: dict) -> dict | None:
    place_id = str(place.get("id") or "").strip()
    if not PLACE_ID_RE.fullmatch(place_id):
        return None
    loc = place.get("location") or {}
    opening = place.get("regularOpeningHours") or {}
    # El nombre, dirección y horario se devuelven solo para mostrarlos en esta
    # consulta. La aplicación conserva únicamente el Place ID en la base de datos.
    return {
        "id": place_id,
        "nombre": _text(place.get("displayName")) or "Establecimiento",
        "direccion": str(place.get("formattedAddress") or "").strip(),
        "tipo": _text(place.get("primaryTypeDisplayName")),
        "lat": loc.get("latitude"),
        "lon": loc.get("longitude"),
        "price_level": str(place.get("priceLevel") or "").strip(),
        "price_range": _normalise_price_range(place.get("priceRange")),
        "horarios": [str(x) for x in (opening.get("weekdayDescriptions") or []) if str(x).strip()],
        "google_maps_url": str(place.get("googleMapsUri") or "").strip()
            or f"https://www.google.com/maps/search/?api=1&query=restaurant&query_place_id={quote(place_id)}",
    }



def search_places_for_itinerary(query: str, destination: str, municipality: str = '', center=None, include_price: bool = False, page_size: int = 10):
    """Busca fichas actuales para el generador; no persiste contenido de Google."""
    query = str(query or '').strip()[:120]
    destination = str(destination or '').strip()[:100]
    municipality = str(municipality or '').strip()[:100]
    if not query or not destination:
        return []
    area = ', '.join(x for x in (municipality, destination, 'México') if x)
    text_query = f'{query} en {area}'
    body = {
        'textQuery': text_query,
        'pageSize': max(1, min(int(page_size or 10), 20)),
        'languageCode': 'es',
        'regionCode': 'MX',
    }
    if center and len(center) == 2:
        try:
            lat, lon = float(center[0]), float(center[1])
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                body['locationBias'] = {'circle': {'center': {'latitude': lat, 'longitude': lon}, 'radius': 12000.0}}
        except (TypeError, ValueError):
            pass
    fields = SEARCH_FIELDS_WITH_PRICE if include_price else SEARCH_FIELDS
    try:
        try:
            payload = _google_request(SEARCH_URL, 'POST', body, fields)
        except PlacesProviderError:
            if not include_price:
                raise
            payload = _google_request(SEARCH_URL, 'POST', body, SEARCH_FIELDS)
    except PlacesProviderError:
        raise
    results = []
    for raw in payload.get('places', []) or []:
        item = _normalise(raw)
        if item:
            results.append(item)
    return results

def register_google_places(app, destinos: dict):
    @app.get("/api/google-places/search")
    def google_places_search():
        destination = str(request.args.get("destino") or "").strip()[:100]
        municipality = str(request.args.get("municipio") or "").strip()[:100]
        query = str(request.args.get("q") or "").strip()[:120]
        try:
            lat = float(request.args["lat"]) if request.args.get("lat") else None
            lon = float(request.args["lon"]) if request.args.get("lon") else None
            if (lat is None) != (lon is None):
                raise ValueError
            if lat is not None and not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError
        except (ValueError, TypeError):
            return jsonify({"error": "Las coordenadas de búsqueda no son válidas."}), 400

        if not query:
            area = ", ".join(x for x in (municipality, destination, "México") if x)
            if not destination:
                return jsonify({"error": "Selecciona un destino para buscar restaurantes."}), 400
            query = f"restaurantes y cafeterías en {area}"
        elif "México" not in query and destination:
            area = ", ".join(x for x in (municipality, destination, "México") if x)
            query = f"{query} en {area}"

        body = {"textQuery": query, "pageSize": 10, "languageCode": "es", "regionCode": "MX"}
        if lat is not None:
            body["locationBias"] = {
                "circle": {"center": {"latitude": lat, "longitude": lon}, "radius": 5000.0}
            }
        elif destination in destinos:
            center = destinos[destination]
            body["locationBias"] = {
                "circle": {"center": {"latitude": float(center[0]), "longitude": float(center[1])}, "radius": 30000.0}
            }

        price_range_field_requested = True
        try:
            try:
                payload = _google_request(SEARCH_URL, "POST", body, SEARCH_FIELDS_WITH_PRICE)
            except PlacesProviderError:
                # La Demo Key o el proyecto pueden no tener habilitado el SKU
                # Enterprise. Reintentamos sin priceRange para no romper la búsqueda.
                price_range_field_requested = False
                payload = _google_request(SEARCH_URL, "POST", body, SEARCH_FIELDS)
        except PlacesProviderError as exc:
            return jsonify({"error": str(exc)}), exc.status

        results = []
        for raw in payload.get("places", []) or []:
            item = _normalise(raw)
            if item:
                results.append(item)
        # No se guarda ni cachea contenido de Google; solo se devuelve para la consulta actual.
        return jsonify({
            "resultados": results,
            "fuente": "Google Maps",
            "aviso": "Resultados de Google Maps. El rango monetario se muestra únicamente cuando Places API lo devuelve para ese establecimiento. No representa el precio de cada platillo ni una reservación.",
            "atribucion": "Google Maps",
            "price_range_field_requested": price_range_field_requested,
            "total": len(results),
        })

    @app.get("/api/google-places/details")
    def google_places_details():
        place_id = str(request.args.get("place_id") or "").strip()
        if not PLACE_ID_RE.fullmatch(place_id):
            return jsonify({"error": "El identificador del establecimiento no es válido."}), 400
        url = DETAILS_URL.format(quote(place_id, safe=""))
        extended = True
        try:
            # priceRange, priceLevel y regularOpeningHours pertenecen a campos
            # de nivel Enterprise. Si la clave no tiene acceso, se mantiene la ficha básica.
            try:
                payload = _google_request(url, "GET", None, DETAIL_FIELDS_EXTENDED)
            except PlacesProviderError:
                extended = False
                payload = _google_request(url, "GET", None, DETAIL_FIELDS)
        except PlacesProviderError as exc:
            return jsonify({"error": str(exc)}), exc.status
        item = _normalise(payload)
        if not item:
            return jsonify({"error": "Google Maps no devolvió una ficha válida para este establecimiento."}), 404
        item["datos_comerciales_disponibles"] = extended and bool(item.get("price_level") or item.get("price_range") or item.get("horarios"))
        item["price_range_available"] = bool(item.get("price_range"))
        return jsonify({"lugar": item, "fuente": "Google Maps", "atribucion": "Google Maps"})
