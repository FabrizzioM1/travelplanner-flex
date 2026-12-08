"""Weather forecast for the exact travel dates using Open-Meteo.

Only real forecast days are returned. Open-Meteo exposes up to 16 forecast days;
farther dates are explicitly marked unavailable instead of being fabricated.
"""
from __future__ import annotations
import json
from datetime import date, timedelta
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

FIELDS = ('temperature_2m_max', 'temperature_2m_min', 'precipitation_probability_max',
          'precipitation_sum', 'weather_code', 'wind_speed_10m_max')


def _get_json(url, fetch=urlopen, timeout=15):
    req = Request(url, headers={'Accept': 'application/json',
                                'User-Agent': 'TravelPlannerFlex/4.3 (weather forecast; educational project)'})
    try:
        with fetch(req, timeout=timeout) as response:
            raw = response.read()
        payload = json.loads(raw.decode('utf-8'))
    except HTTPError as exc:
        try:
            detail = exc.read().decode('utf-8', 'replace')
        except Exception:
            detail = str(exc)
        raise RuntimeError(f'Open-Meteo respondió HTTP {exc.code}: {detail[:250]}') from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f'No se pudo conectar con Open-Meteo: {exc}') from exc
    except (ValueError, UnicodeDecodeError) as exc:
        raise RuntimeError('Open-Meteo devolvió una respuesta que no es JSON válido.') from exc
    if isinstance(payload, dict) and payload.get('error'):
        raise RuntimeError(str(payload.get('reason') or 'Open-Meteo rechazó la consulta.'))
    return payload


def geocode_location(location, state='', fetch=urlopen):
    """Resolve a Mexican municipality/city to coordinates, returning None if ambiguous/unavailable."""
    location = str(location or '').strip()
    state = str(state or '').strip()
    queries = [', '.join(x for x in [location, state, 'México'] if x)]
    if state and location:
        queries.append(location)
    if not queries[0] or len(queries[0]) < 3:
        return None
    results = []
    for query in queries:
        url = 'https://geocoding-api.open-meteo.com/v1/search?' + urlencode({
            'name': query, 'count': 10, 'language': 'es', 'format': 'json', 'countryCode': 'MX'
        })
        try:
            payload = _get_json(url, fetch=fetch, timeout=12)
        except Exception:
            continue
        candidates = [x for x in payload.get('results') or [] if x.get('country_code') == 'MX'
                      and isinstance(x.get('latitude'), (int, float)) and isinstance(x.get('longitude'), (int, float))]
        if state:
            state_norm = _norm(state)
            candidates = [x for x in candidates if state_norm in _norm(x.get('admin1', '')) or _norm(x.get('admin1', '')) in state_norm]
        if candidates:
            results = candidates
            break
    if not results:
        return None
    # Prefer populated settlements, not a similarly named feature with no population.
    results.sort(key=lambda x: (-(int(x.get('population') or 0)), x.get('feature_code') != 'PPL'))
    best = results[0]
    return {'lat': float(best['latitude']), 'lon': float(best['longitude']),
            'nombre': best.get('name') or location, 'estado': best.get('admin1') or state,
            'pais': best.get('country') or 'México', 'timezone': best.get('timezone') or 'auto'}


def _norm(s):
    import unicodedata
    return ''.join(c for c in unicodedata.normalize('NFD', str(s or '').lower()) if unicodedata.category(c) != 'Mn')


def forecast(lat, lon, start, end, label, fetch=urlopen, today=None):
    result = {'fuente': 'Open-Meteo', 'ubicacion': label, 'clima': None,
              'es_pronostico_real': False, 'nota': '', 'fecha_inicio': start,
              'fecha_fin': end, 'url_fuente': 'https://open-meteo.com/en/docs'}
    try:
        start_day = date.fromisoformat(str(start)[:10])
        end_day = date.fromisoformat(str(end)[:10])
        today = today or date.today()
        if end_day < start_day:
            result['nota'] = 'Las fechas del viaje son inválidas: la salida es anterior a la llegada.'
            return result
        if end_day < today:
            result['nota'] = 'Las fechas del viaje ya pasaron. El servicio de pronóstico no devuelve el clima futuro de fechas anteriores.'
            return result
        last_available = today + timedelta(days=15)
        if start_day > last_available:
            result['nota'] = f'El pronóstico todavía no está disponible para estas fechas. Open-Meteo permite consultar hasta {last_available.isoformat()} (16 días contando hoy).'
            return result
        params = {'latitude': float(lat), 'longitude': float(lon), 'daily': ','.join(FIELDS),
                  'timezone': 'auto', 'forecast_days': 16, 'temperature_unit': 'celsius',
                  'wind_speed_unit': 'kmh', 'precipitation_unit': 'mm'}
        payload = _get_json('https://api.open-meteo.com/v1/forecast?' + urlencode(params), fetch=fetch, timeout=18)
        daily = payload.get('daily') or {}
        dates = daily.get('time') or []
        idx = [i for i, day in enumerate(dates) if str(start)[:10] <= day <= str(end)[:10]]
        if not idx:
            result['nota'] = 'Open-Meteo no devolvió días dentro de las fechas seleccionadas. No se sustituyeron por un pronóstico genérico.'
            return result
        climate = {'time': [dates[i] for i in idx]}
        for key in FIELDS:
            values = daily.get(key) or []
            climate[key] = [values[i] if i < len(values) else None for i in idx]
        result['clima'] = climate
        result['es_pronostico_real'] = True
        result['zona_horaria'] = payload.get('timezone') or 'local del destino'
        result['nota'] = 'Pronóstico meteorológico real para los días mostrados. Se actualiza y puede cambiar.'
        if dates[idx[0]] != str(start)[:10] or dates[idx[-1]] != str(end)[:10]:
            result['nota'] += ' Solo se muestran las fechas que ya tienen pronóstico; las demás fechas del viaje aún están fuera del horizonte de 16 días.'
        if start_day < today:
            result['nota'] += ' Los días anteriores a hoy no se incluyen en el pronóstico.'
    except ValueError:
        result['nota'] = 'Las fechas o coordenadas del viaje no tienen un formato válido.'
    except Exception as exc:
        result['nota'] = str(exc) or 'No se pudo consultar Open-Meteo. Intenta más tarde; no se generaron datos simulados.'
    return result
