import sys
import types
import unittest

# The pure planning helpers can be tested without starting a Flask app.
if 'flask' not in sys.modules:
    try:
        import flask  # noqa: F401
    except ImportError:
        flask_stub = types.ModuleType('flask')
        flask_stub.jsonify = lambda *args, **kwargs: None
        flask_stub.request = object()
        flask_stub.send_file = lambda *args, **kwargs: None
        sys.modules['flask'] = flask_stub

from generador_viajes_v4 import resolve_origin_coordinates
from planificador_v3 import _has_return_transport, _ticket_tariff_pending


class OriginGeocodingTests(unittest.TestCase):
    def test_uses_city_coordinates_when_geocoder_finds_city(self):
        coords, source, warning = resolve_origin_coordinates(
            'Guadalajara', 'Jalisco', (20.67, -103.35),
            lambda city, state: {'lat': 20.6597, 'lon': -103.3496}
        )
        self.assertEqual(coords, (20.6597, -103.3496))
        self.assertEqual(source, 'ciudad_geocodificada')
        self.assertEqual(warning, '')

    def test_falls_back_to_state_reference_with_warning_when_city_missing(self):
        coords, source, warning = resolve_origin_coordinates(
            '', 'Jalisco', (20.67, -103.35), lambda city, state: None
        )
        self.assertEqual(coords, (20.67, -103.35))
        self.assertEqual(source, 'centro_estatal')
        self.assertIn('No indicaste ciudad', warning)

    def test_falls_back_with_warning_when_geocoding_fails(self):
        def fail(city, state):
            raise TimeoutError('geocoder unavailable')
        coords, source, warning = resolve_origin_coordinates(
            'Ciudad inventada', 'Jalisco', (20.67, -103.35), fail
        )
        self.assertEqual(coords, (20.67, -103.35))
        self.assertEqual(source, 'centro_estatal')
        self.assertIn('No se pudo localizar', warning)


class ReturnRouteTests(unittest.TestCase):
    def test_explicit_return_ticket_is_recognized(self):
        self.assertTrue(_has_return_transport([{'tipo': 'boleto_regreso'}], []))

    def test_reverse_route_on_later_date_is_recognized(self):
        transports = [
            {'origen': 'Xalapa, Veracruz', 'destino': 'Veracruz, Veracruz', 'fecha_hora_salida': '2026-12-08T08:00'},
            {'origen': 'Veracruz', 'destino': 'Xalapa', 'fecha_hora_salida': '2026-12-10T18:00'},
        ]
        self.assertTrue(_has_return_transport([], transports))

    def test_same_direction_is_not_mistaken_for_return(self):
        transports = [
            {'origen': 'Xalapa', 'destino': 'Veracruz', 'fecha_hora_salida': '2026-12-08T08:00'},
            {'origen': 'Xalapa', 'destino': 'Veracruz', 'fecha_hora_salida': '2026-12-10T18:00'},
        ]
        self.assertFalse(_has_return_transport([], transports))

    def test_reverse_route_on_same_day_is_recognized(self):
        transports = [
            {'origen': 'Xalapa', 'destino': 'Veracruz', 'fecha_hora_salida': '2026-12-08T08:00'},
            {'origen': 'Veracruz', 'destino': 'Xalapa', 'fecha_hora_salida': '2026-12-08T18:00'},
        ]
        self.assertTrue(_has_return_transport([], transports))


class PendingTicketTests(unittest.TestCase):
    def test_zero_price_auto_ticket_is_marked_pending(self):
        item = {
            'tipo': 'boleto_ida', 'incluido': 0, 'precio_unitario': 0,
            'cantidad': 1, 'personas': 4,
            'nota': 'TARIFA_PENDIENTE: No se asignó precio automático por ruta corta.'
        }
        self.assertTrue(_ticket_tariff_pending(item))

    def test_paid_ticket_is_not_marked_pending(self):
        item = {
            'tipo': 'boleto_regreso', 'incluido': 0, 'precio_unitario': 1200,
            'cantidad': 1, 'personas': 4,
            'nota': 'Cotización capturada por el usuario.'
        }
        self.assertFalse(_ticket_tariff_pending(item))

    def test_included_ticket_is_not_marked_pending(self):
        item = {
            'tipo': 'boleto_ida', 'incluido': 1, 'precio_unitario': 0,
            'cantidad': 1, 'personas': 4,
            'nota': 'TARIFA_PENDIENTE: No se asignó precio automático.'
        }
        self.assertFalse(_ticket_tariff_pending(item))

    def test_linked_ticket_is_not_marked_pending(self):
        item = {
            'tipo': 'boleto_ida', 'incluido': 0, 'precio_unitario': 0,
            'cantidad': 1, 'personas': 4,
            'nota': 'TARIFA_PENDIENTE: No se asignó precio automático.'
        }
        self.assertFalse(_ticket_tariff_pending(item, linked=True))


if __name__ == '__main__':
    unittest.main()
